<!-- run on feat/user-led-placement 9458f7a (user-led placement, findings, CFD patches), 2026-11-26 -->
# Batch report

**within limits 31 / total 103 (30%)**

Within limits: every check inside its usual limit and no plan warnings. With findings: deployed, but the anatomy is outside the device's usual limits somewhere (a finding, not a fault).

| category | count |
|---|---|
| within_limits | 31 |
| with_findings | 67 |
| failed | 4 |
| could_not_deploy | 1 |
| error | 0 |

| case | category | failing checks | coverage | seconds | note |
|---|---|---|---|---|---|
| 0010 | failed | outputs, end_squeeze | 25.1% | 8.6 | the vessel narrows to 1.67 mm at a stent end, more than 30% below the 2.75 mm device |
| 0011 | failed | outputs | 33.8% | 8.3 | the vessel is 2.94 mm wide under the stent, wider than the 2.75 mm device: rings there will not touch the wall |
| 0044 | failed | outputs, end_squeeze | 28.0% | 11.3 | the vessel is 1.68 mm wide, below the 2.0 mm devices are labelled for; the vessel narrows to 0.99 mm at a stent end, mor |
| 0058 | failed | kinks, outputs, end_squeeze | 30.9% | 10.3 | the vessel narrows to 1.50 mm at a stent end, more than 30% below the 2.5 mm device; the stent does not cover the openin |
| 0096 | could_not_deploy |  |  | 1.3 | the braid would run past the vessel start: move the far end downstream or use a shorter device |
| 0006 | with_findings | apposition, kinks, end_squeeze | 22.0% | 14.2 | the vessel is 4.75 mm wide under the stent, wider than the 4.25 mm device: rings there will not touch the wall; the vess |
| 0008 | with_findings | end_squeeze | 25.8% | 19.7 | the vessel narrows to 2.26 mm at a stent end, more than 30% below the 3.25 mm device |
| 0009 | with_findings | kinks, end_squeeze | 28.5% | 16.7 | the vessel narrows to 1.18 mm at a stent end, more than 30% below the 2.75 mm device |
| 0012 | with_findings | kinks, end_squeeze | 27.9% | 19.2 | the vessel narrows to 0.97 mm at a stent end, more than 30% below the 2.75 mm device; the stent would run from 78.7 to 1 |
| 0013 | with_findings | apposition | 16.7% | 12.7 | the vessel is 6.45 mm wide under the stent, wider than the largest device (5.0 mm); the aneurysm point is 11.4 mm from t |
| 0014 | with_findings | apposition | 21.6% | 16.1 | the vessel is 5.17 mm wide under the stent, wider than the largest device (5.0 mm) |
| 0019 | with_findings |  | 30.9% | 16.4 | no aneurysm opening found beside the path at the aneurysm point |
| 0020 | with_findings | kinks, end_squeeze | 20.1% | 15.5 | the vessel narrows to 1.40 mm at a stent end, more than 30% below the 3.5 mm device |
| 0021 | with_findings |  | 35.0% | 15.5 | the vessel is 2.64 mm wide under the stent, wider than the 2.5 mm device: rings there will not touch the wall |
| 0022 | with_findings | end_squeeze | 26.9% | 12.9 | the vessel narrows to 2.82 mm at a stent end, more than 30% below the 4.25 mm device |
| 0026 | with_findings | apposition | 22.6% | 11.5 | the vessel is 6.08 mm wide under the stent, wider than the largest device (5.0 mm) |
| 0028a | with_findings | kinks, end_squeeze | 31.0% | 15.3 | the vessel narrows to 1.29 mm at a stent end, more than 30% below the 2.75 mm device; the stent would run from 51.1 to 6 |
| 0028b | with_findings | end_squeeze | 34.3% | 16.5 | the vessel narrows to 1.32 mm at a stent end, more than 30% below the 2.5 mm device |
| 0029 | with_findings | kinks, aneurysm_opening, end_squeeze |  | 13.8 | the vessel narrows to 1.05 mm at a stent end, more than 30% below the 3.0 mm device; the stent does not cover the openin |
| 0030 | with_findings | end_squeeze | 25.4% | 14.5 | the vessel narrows to 1.50 mm at a stent end, more than 30% below the 2.75 mm device |
| 0031 | with_findings | kinks, end_squeeze | 22.5% | 17.8 | the vessel narrows to 0.94 mm at a stent end, more than 30% below the 3.25 mm device |
| 0032 | with_findings | end_squeeze | 26.5% | 15.7 | the vessel narrows to 1.76 mm at a stent end, more than 30% below the 3.0 mm device |
| 0034 | with_findings | kinks, end_squeeze | 23.9% | 15.5 | the vessel narrows to 2.56 mm at a stent end, more than 30% below the 3.75 mm device |
| 0035 | with_findings | apposition | 28.1% | 21.8 | the vessel is 3.93 mm wide under the stent, wider than the 3.5 mm device: rings there will not touch the wall |
| 0036 | with_findings | kinks, end_squeeze | 26.6% | 19.2 | the vessel narrows to 0.92 mm at a stent end, more than 30% below the 2.75 mm device; the aneurysm point is 10.3 mm from |
| 0038 | with_findings | apposition, kinks, end_squeeze | 20.0% | 18.2 | the vessel narrows to 1.83 mm at a stent end, more than 30% below the 4.75 mm device |
| 0039 | with_findings | kinks, end_squeeze | 20.5% | 20.8 | the vessel narrows to 0.95 mm at a stent end, more than 30% below the 3.5 mm device; the aneurysm point is 11.5 mm from  |
| 0040 | with_findings | kinks | 24.2% | 14.2 |  |
| 0041 | with_findings | apposition, end_squeeze | 14.9% | 14.7 | the vessel is 5.95 mm wide under the stent, wider than the largest device (5.0 mm); the vessel narrows to 2.35 mm at a s |
| 0045 | with_findings | end_squeeze | 28.3% | 16.2 | the vessel narrows to 1.89 mm at a stent end, more than 30% below the 3.25 mm device |
| 0046 | with_findings | end_squeeze | 16.9% | 19.3 | the vessel narrows to 2.52 mm at a stent end, more than 30% below the 4.5 mm device |
| 0047 | with_findings | kinks, end_squeeze | 22.9% | 16.1 | the vessel narrows to 0.91 mm at a stent end, more than 30% below the 3.25 mm device; the stent does not cover the openi |
| 0048 | with_findings |  | 22.7% | 14.2 | no aneurysm opening found beside the path at the aneurysm point |
| 0049 | with_findings | end_squeeze | 22.5% | 14.5 | the vessel narrows to 1.53 mm at a stent end, more than 30% below the 3.0 mm device; no aneurysm opening found beside th |
| 0050 | with_findings | kinks, end_squeeze | 30.0% | 13.5 | the vessel narrows to 0.85 mm at a stent end, more than 30% below the 2.5 mm device; the stent would run from 56.4 to 76 |
| 0051 | with_findings | kinks, end_squeeze | 30.7% | 12.8 | the vessel narrows to 1.37 mm at a stent end, more than 30% below the 2.75 mm device; the stent would run from 46.9 to 6 |
| 0052 | with_findings | end_squeeze | 28.4% | 15.3 | the vessel narrows to 2.00 mm at a stent end, more than 30% below the 3.25 mm device |
| 0053 | with_findings | kinks, end_squeeze | 30.4% | 17.2 | the vessel narrows to 1.18 mm at a stent end, more than 30% below the 2.5 mm device; the stent does not cover the openin |
| 0054 | with_findings | kinks, end_squeeze | 22.1% | 13.0 | the vessel narrows to 1.17 mm at a stent end, more than 30% below the 3.25 mm device |
| 0055 | with_findings | apposition | 28.3% | 15.6 |  |
| 0056 | with_findings | kinks, end_squeeze | 28.6% | 14.0 | the vessel narrows to 1.52 mm at a stent end, more than 30% below the 2.5 mm device; no aneurysm opening found beside th |
| 0057a | with_findings | kinks, end_squeeze | 19.0% | 18.4 | the vessel narrows to 1.31 mm at a stent end, more than 30% below the 4.0 mm device; parent vessel is 1.75 mm wide at th |
| 0057b | with_findings | end_squeeze | 18.7% | 17.6 | the vessel narrows to 1.41 mm at a stent end, more than 30% below the 4.0 mm device |
| 0059 | with_findings | kinks, end_squeeze | 28.0% | 16.5 | the vessel narrows to 1.28 mm at a stent end, more than 30% below the 2.75 mm device; the aneurysm point is 11.1 mm from |
| 0060 | with_findings | kinks, end_squeeze | 24.5% | 16.2 | the vessel narrows to 1.36 mm at a stent end, more than 30% below the 3.75 mm device; the stent would run from 76.4 to 9 |
| 0061 | with_findings | kinks, end_squeeze | 28.3% | 12.1 | the vessel is 1.82 mm wide, below the 2.0 mm devices are labelled for; the vessel narrows to 1.02 mm at a stent end, mor |
| 0062 | with_findings | kinks, end_squeeze | 19.1% | 16.3 | the vessel narrows to 1.83 mm at a stent end, more than 30% below the 4.5 mm device |
| 0063 | with_findings | kinks, end_squeeze | 21.2% | 21.9 | the vessel narrows to 1.15 mm at a stent end, more than 30% below the 4.25 mm device |
| 0068 | with_findings | kinks, end_squeeze | 31.4% | 13.0 | the vessel narrows to 1.59 mm at a stent end, more than 30% below the 2.75 mm device |
| 0069 | with_findings | kinks, end_squeeze | 28.4% | 12.7 | the vessel narrows to 1.62 mm at a stent end, more than 30% below the 2.5 mm device; parent vessel is 1.97 mm wide at th |
| 0070 | with_findings | end_squeeze | 18.2% | 12.2 | the vessel narrows to 2.80 mm at a stent end, more than 30% below the 4.75 mm device; no aneurysm opening found beside t |
| 0071 | with_findings | end_squeeze | 26.0% | 15.3 | the vessel narrows to 1.83 mm at a stent end, more than 30% below the 3.5 mm device |
| 0072 | with_findings | apposition, kinks, end_squeeze | 18.6% | 18.4 | the vessel is 6.48 mm wide under the stent, wider than the largest device (5.0 mm); the vessel narrows to 2.13 mm at a s |
| 0073 | with_findings | kinks, end_squeeze | 37.5% | 13.7 | the vessel narrows to 1.35 mm at a stent end, more than 30% below the 2.5 mm device; the stent would run from 57.9 to 75 |
| 0074a | with_findings | kinks | 20.5% | 13.7 |  |
| 0075 | with_findings | apposition, kinks | 18.7% | 19.3 | the vessel is 6.38 mm wide under the stent, wider than the largest device (5.0 mm) |
| 0076 | with_findings | kinks | 15.5% | 17.0 |  |
| 0077 | with_findings | kinks, end_squeeze | 21.4% | 15.7 | the vessel narrows to 1.36 mm at a stent end, more than 30% below the 3.5 mm device |
| 0078 | with_findings | kinks, end_squeeze | 24.2% | 13.6 | the vessel narrows to 1.42 mm at a stent end, more than 30% below the 3.5 mm device |
| 0081 | with_findings | kinks, end_squeeze | 27.1% | 15.7 | the vessel is 1.79 mm wide, below the 2.0 mm devices are labelled for; the vessel narrows to 1.11 mm at a stent end, mor |
| 0082 | with_findings | apposition, kinks, end_squeeze | 27.8% | 14.8 | the vessel narrows to 1.24 mm at a stent end, more than 30% below the 2.5 mm device; the stent would run from 68.0 to 91 |
| 0083 | with_findings | kinks, end_squeeze | 25.2% | 18.5 | the vessel is 1.87 mm wide, below the 2.0 mm devices are labelled for; the vessel narrows to 1.42 mm at a stent end, mor |
| 0084 | with_findings | kinks, end_squeeze | 29.5% | 15.9 | the vessel is 1.61 mm wide, below the 2.0 mm devices are labelled for; the vessel narrows to 1.21 mm at a stent end, mor |
| 0086 | with_findings | kinks | 24.7% | 13.2 | the stent does not cover the opening (43.0–48.5 mm) plus 3 mm each side |
| 0087 | with_findings | end_squeeze | 18.6% | 13.5 | the vessel narrows to 2.10 mm at a stent end, more than 30% below the 3.5 mm device; no aneurysm opening found beside th |
| 0088a | with_findings |  | 17.4% | 16.3 | the stent does not cover the opening (63.2–71.1 mm) plus 3 mm each side |
| 0088b | with_findings |  | 30.8% | 14.4 | the vessel is 3.32 mm wide under the stent, wider than the 3.25 mm device: rings there will not touch the wall |
| 0091 | with_findings | end_squeeze | 21.3% | 12.6 | the vessel narrows to 1.65 mm at a stent end, more than 30% below the 3.5 mm device; the stent would run from 33.1 to 55 |
| 0094 | with_findings | kinks, end_squeeze | 25.7% | 13.6 | the vessel narrows to 1.06 mm at a stent end, more than 30% below the 2.75 mm device; the stent would run from 33.4 to 5 |
| 0095 | with_findings | apposition, kinks, end_squeeze | 21.2% | 13.1 | the vessel narrows to 1.64 mm at a stent end, more than 30% below the 3.75 mm device; the stent does not cover the openi |
| 0098 | with_findings | apposition, kinks, end_squeeze | 20.1% | 17.1 | the vessel narrows to 1.16 mm at a stent end, more than 30% below the 4.0 mm device; the aneurysm point is 10.7 mm from  |
| 0099 | with_findings | kinks, end_squeeze | 26.1% | 14.2 | the vessel narrows to 1.40 mm at a stent end, more than 30% below the 2.75 mm device |
| 0001 | within_limits |  | 25.4% | 12.9 |  |
| 0002 | within_limits |  | 27.4% | 16.0 |  |
| 0003 | within_limits |  | 24.3% | 13.1 |  |
| 0004 | within_limits |  | 28.8% | 13.3 |  |
| 0005 | within_limits |  | 27.0% | 15.0 |  |
| 0007 | within_limits |  | 9.5% | 17.9 |  |
| 0015 | within_limits |  | 26.1% | 12.7 |  |
| 0016 | within_limits |  | 25.8% | 15.4 |  |
| 0017 | within_limits |  | 23.4% | 14.8 |  |
| 0018 | within_limits |  | 21.2% | 12.3 |  |
| 0023 | within_limits |  | 27.5% | 11.8 |  |
| 0024 | within_limits |  | 17.9% | 13.0 |  |
| 0025 | within_limits |  | 28.7% | 14.6 |  |
| 0027 | within_limits |  | 20.2% | 14.7 |  |
| 0033 | within_limits |  | 33.1% | 19.9 |  |
| 0037 | within_limits |  | 30.5% | 13.5 |  |
| 0042 | within_limits |  | 22.2% | 16.0 |  |
| 0043 | within_limits |  | 28.7% | 12.5 |  |
| 0064 | within_limits |  | 13.6% | 14.8 |  |
| 0065 | within_limits |  | 25.1% | 13.9 |  |
| 0066 | within_limits |  | 26.6% | 16.1 |  |
| 0067 | within_limits |  | 21.2% | 13.9 |  |
| 0074b | within_limits |  | 29.3% | 13.7 |  |
| 0079 | within_limits |  | 32.4% | 18.9 |  |
| 0080 | within_limits |  | 31.2% | 14.1 |  |
| 0085 | within_limits |  | 24.4% | 13.8 |  |
| 0089 | within_limits |  | 15.1% | 14.2 |  |
| 0090 | within_limits |  | 21.1% | 17.2 |  |
| 0092 | within_limits |  | 31.0% | 13.4 |  |
| 0093 | within_limits |  | 36.3% | 12.8 |  |
| 0097 | within_limits |  | 20.0% | 12.1 |  |
