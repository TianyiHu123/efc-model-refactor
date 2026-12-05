# Reviewed combined raw producer identity

The 06C3-B joint normalization consumer reads the accepted raw products
without rerunning the RF model. The raw completions were produced by
`e05aca349428582e3016a314726a9c0dc882a5a3`; the documentation
baseline is `223d6f195a7036e4038d829c32858010a651ea6f`.
Changing the current coordinator changes its implementation SHA-256, so
its strict active-attempt `raw`/`index-raw` identity check remains scoped to
active production. `elm.accepted_raw` instead verifies the immutable raw
completion identity against the producer files at the reviewed revision.

The read-only audit requires the byte-exact committed raw closeout summary,
its four ordered index and site-summary paths and SHA-256 digests, the
accepted 06C3-A site handoff, original 1,024 IDs/rows per site, source
config/static/model identities, and each referenced NetCDF and sibling
completion. Every opened NetCDF passes the existing five-statistic,
CF noleap, layer/depth and source-provenance validator. It does not rewrite
an accepted raw file, index or completion to satisfy a changed checkout.

The scheduler-free suite passed **21/21** tests with the approved Perlmutter
Python interpreter. The new tests exercise a real NetCDF fixture and reject
wrong producer hashes/revisions, raw bytes, index/order/member identity,
handoff and summary digests, incomplete populations and bad raw schemas.
Legacy campaign and normalization tests passed. `git diff --check` passed.

The bounded ABBY `g00001` compute-node smoke passed on shared QOS, account
`m4803`, job `62672268` (2 CPUs, 8 GB requested, 15-minute limit). It
completed `0:0` in 1:00 with 314,868 KB peak batch RSS and verified the
accepted raw SHA-256
`c35dc4686bdf9e0b37ceb198574bbb90022b2572597c828c0c8ff3a95b97f372`.
The accepted ABBY index SHA-256 remained
`d8ddb57d04453df4502f05031007c40c8ff64f94b615f0409e1adafdffa7a39a`.
Its read-only audit is
`/pscratch/sd/t/tianyihu/efc-prediction/ABBY/06c3b_joint_normalization/test/attempt1/accepted_raw_audit.json`
(SHA-256 `330d6d0cb8790947dde76df1d3fcad31333f61a475959d9b39323024d9d77571`).
The exact submitted script and logs are in that test attempt. Full-site
read-only audits are the next gate before freezing any reference.
