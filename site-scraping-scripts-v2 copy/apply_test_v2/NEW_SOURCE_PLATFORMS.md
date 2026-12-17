# Application platforms of new sources

One row per source: where its jobs are actually applied for. Helpers append rows; the form-filler helper reads this.

| Source | Folder | How you apply (checked 25 Nov 2026) |
| --- | --- | --- |
| NHS Jobs | nhsjobs/ | Mostly NHS Jobs' own form (`/candidate/application/<ref>/...`, needs an NHS Jobs account). Some adverts: "ats-direct-apply" = the employer's own system (e.g. Trac). Per job in `raw_record.apply_kind` after `--details`. |
| NHS Scotland Jobs | nhsscotland/ | JobTrain portal itself (`/DecideInternalExternal/DecideInternalExternal?JobId=<id>`), own account and form. |
| Jobs Go Public | jobsgopublic/ | `applicationWorkflow` in raw_record: `external` = employer's own site (link on the job page), otherwise the Jobs Go Public form. |
| Find a Job (Work Hub) | findajob/ | Links out: `/jobs/<id>/apply?applyMethod=WEBSITE` redirects to the employer's or agency's site. |
| Public bodies: Bank of England, Scottish Government | public_bodies/ | Oracle Recruiting Cloud candidate site (CX_1001 / CX_1). |
| Public bodies: FCA, Ofcom, ICO, National Archives | public_bodies/ | Workday (`<tenant>.wd3.myworkdayjobs.com`). |
| Public bodies: British Council | public_bodies/ | Eightfold career site (careers.britishcouncil.org). |
| Public bodies: BBC | public_bodies/ | SAP SuccessFactors career site (careers.bbc.co.uk). |
| Public bodies: NI Assembly | public_bodies/ | MHR iTrent (niassli.webitrent.com). |
| Not built: UKHSA, CMA, Ofgem, AI Security Institute, ONS | civilservice/ | Post on Civil Service Jobs (own form), already covered by civilservice/. |
