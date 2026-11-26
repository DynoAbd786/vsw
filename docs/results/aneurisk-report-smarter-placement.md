<!-- run on feat/smarter-placement (slide to fit, spike-free sizing as fallback), 2026-11-26 -->
# Batch report

**passed 36 / total 103 (35%)**

| category | count |
|---|---|
| passed | 36 |
| failed | 9 |
| out_of_device_range | 45 |
| error | 13 |

| case | category | failing checks | coverage | seconds | note |
|---|---|---|---|---|---|
| 0013 | error |  |  | 4.9 | PlacementError: the aneurysm point is 11.4 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0019 | error |  |  | 5.3 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0036 | error |  |  | 6.8 | PlacementError: the aneurysm point is 10.3 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0039 | error |  |  | 6.7 | PlacementError: the aneurysm point is 11.5 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0041 | error |  |  | 3.2 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0044 | error |  |  | 5.3 | PlacementError: the aneurysm point is 11.5 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0048 | error |  |  | 3.4 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0049 | error |  |  | 2.7 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0056 | error |  |  | 1.9 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0059 | error |  |  | 2.7 | PlacementError: the aneurysm point is 11.1 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0070 | error |  |  | 1.9 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0087 | error |  |  | 1.6 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0098 | error |  |  | 3.3 | PlacementError: the aneurysm point is 10.7 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0006 | failed | apposition, kinks | 22.0% | 12.5 |  |
| 0011 | failed | outputs | 33.8% | 7.3 |  |
| 0035 | failed | apposition, kinks | 28.1% | 16.1 |  |
| 0040 | failed | kinks | 24.2% | 10.4 |  |
| 0065 | failed | kinks | 25.5% | 10.3 |  |
| 0074a | failed | kinks | 20.5% | 9.9 |  |
| 0075 | failed | apposition, kinks | 18.7% | 14.2 |  |
| 0076 | failed | kinks | 15.7% | 14.1 |  |
| 0086 | failed | kinks | 24.7% | 10.1 |  |
| 0009 | out_of_device_range |  |  | 3.3 | the vessel tapers to 1.24 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0010 | out_of_device_range |  |  | 2.9 | the vessel tapers to 1.67 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0012 | out_of_device_range |  |  | 5.3 | the stent would run from 78.7 to 102.1 mm along a 98.4 mm path; the aneurysm is too close to a vessel end |
| 0014 | out_of_device_range |  |  | 5.5 | parent vessel is 5.17 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0020 | out_of_device_range |  |  | 2.3 | the vessel tapers to 1.39 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0026 | out_of_device_range |  |  | 3.2 | parent vessel is 6.08 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0028a | out_of_device_range |  |  | 3.8 | the stent would run from 51.1 to 68.5 mm along a 68.0 mm path; the aneurysm is too close to a vessel end |
| 0028b | out_of_device_range |  |  | 3.8 | the vessel tapers to 1.31 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0029 | out_of_device_range |  |  | 3.4 | parent vessel is 1.31 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0030 | out_of_device_range |  |  | 2.7 | the vessel tapers to 1.49 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0031 | out_of_device_range |  |  | 4.7 | the vessel tapers to 1.19 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0032 | out_of_device_range |  |  | 3.1 | the vessel tapers to 1.63 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0034 | out_of_device_range |  |  | 4.2 | the vessel tapers to 2.46 mm at a stent end, more than 30% below the 3.75 mm device that the widest part needs; no singl |
| 0038 | out_of_device_range |  |  | 4.9 | the vessel tapers to 1.85 mm at a stent end, more than 30% below the 4.75 mm device that the widest part needs; no singl |
| 0045 | out_of_device_range |  |  | 4.3 | the vessel tapers to 1.86 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0046 | out_of_device_range |  |  | 7.7 | the vessel tapers to 2.46 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0047 | out_of_device_range |  |  | 3.5 | parent vessel is 1.76 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0050 | out_of_device_range |  |  | 2.1 | the stent would run from 56.4 to 76.4 mm along a 75.2 mm path; the aneurysm is too close to a vessel end |
| 0051 | out_of_device_range |  |  | 1.9 | the stent would run from 46.9 to 65.6 mm along a 65.3 mm path; the aneurysm is too close to a vessel end |
| 0052 | out_of_device_range |  |  | 3.8 | the vessel tapers to 1.91 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0053 | out_of_device_range |  |  | 5.2 | the stent would run from 91.4 to 111.8 mm along a 105.5 mm path; the aneurysm is too close to a vessel end |
| 0054 | out_of_device_range |  |  | 1.3 | the vessel tapers to 1.35 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0057a | out_of_device_range |  |  | 4.5 | parent vessel is 1.75 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0057b | out_of_device_range |  |  | 4.4 | the vessel tapers to 1.60 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0058 | out_of_device_range |  |  | 3.8 | the stent would run from 87.0 to 107.4 mm along a 99.7 mm path; the aneurysm is too close to a vessel end |
| 0060 | out_of_device_range |  |  | 3.4 | the stent would run from 76.4 to 99.3 mm along a 94.4 mm path; the aneurysm is too close to a vessel end |
| 0061 | out_of_device_range |  |  | 1.1 | parent vessel is 1.82 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0062 | out_of_device_range |  |  | 3.7 | the vessel tapers to 1.83 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0063 | out_of_device_range |  |  | 8.1 | the vessel tapers to 1.53 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0068 | out_of_device_range |  |  | 1.8 | the vessel tapers to 1.51 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0069 | out_of_device_range |  |  | 2.0 | parent vessel is 1.97 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0071 | out_of_device_range |  |  | 3.5 | the vessel tapers to 1.82 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0072 | out_of_device_range |  |  | 7.3 | parent vessel is 6.48 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0073 | out_of_device_range |  |  | 2.1 | the stent would run from 57.9 to 75.5 mm along a 75.0 mm path; the aneurysm is too close to a vessel end |
| 0077 | out_of_device_range |  |  | 2.8 | the vessel tapers to 1.39 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0078 | out_of_device_range |  |  | 1.9 | the vessel tapers to 1.40 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0081 | out_of_device_range |  |  | 2.5 | parent vessel is 1.44 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0082 | out_of_device_range |  |  | 2.7 | the stent would run from 68.0 to 91.2 mm along a 89.9 mm path; the aneurysm is too close to a vessel end |
| 0083 | out_of_device_range |  |  | 4.5 | parent vessel is 1.87 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0084 | out_of_device_range |  |  | 2.8 | parent vessel is 1.61 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0091 | out_of_device_range |  |  | 1.6 | the stent would run from 33.1 to 55.7 mm along a 50.8 mm path; the aneurysm is too close to a vessel end |
| 0094 | out_of_device_range |  |  | 1.4 | the stent would run from 33.4 to 54.1 mm along a 52.4 mm path; the aneurysm is too close to a vessel end |
| 0095 | out_of_device_range |  |  | 1.2 | the stent would run from 24.8 to 45.6 mm along a 38.0 mm path; the aneurysm is too close to a vessel end |
| 0096 | out_of_device_range |  |  | 1.2 | the stent would run from 3.8 to 24.0 mm along a 21.9 mm path; the aneurysm is too close to a vessel end |
| 0099 | out_of_device_range |  |  | 2.3 | the vessel tapers to 1.25 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0001 | passed |  | 25.4% | 9.9 |  |
| 0002 | passed |  | 27.4% | 13.2 |  |
| 0003 | passed |  | 24.2% | 9.6 |  |
| 0004 | passed |  | 28.7% | 9.8 |  |
| 0005 | passed |  | 26.9% | 11.0 |  |
| 0007 | passed |  | 17.2% | 15.4 |  |
| 0008 | passed |  | 25.8% | 16.0 |  |
| 0015 | passed |  | 26.0% | 9.4 |  |
| 0016 | passed |  | 25.8% | 11.7 |  |
| 0017 | passed |  | 23.4% | 11.1 |  |
| 0018 | passed |  | 21.1% | 8.9 |  |
| 0021 | passed |  | 35.0% | 11.7 |  |
| 0022 | passed |  | 26.9% | 9.7 |  |
| 0023 | passed |  | 27.4% | 8.0 |  |
| 0024 | passed |  | 17.9% | 9.2 |  |
| 0025 | passed |  | 28.7% | 10.9 |  |
| 0027 | passed |  | 20.2% | 11.5 |  |
| 0033 | passed |  | 33.1% | 17.3 |  |
| 0037 | passed |  | 30.5% | 10.2 |  |
| 0042 | passed |  | 22.2% | 12.8 |  |
| 0043 | passed |  | 28.6% | 9.1 |  |
| 0055 | passed |  | 28.4% | 12.0 |  |
| 0064 | passed |  | 13.6% | 11.7 |  |
| 0066 | passed |  | 26.7% | 12.5 |  |
| 0067 | passed |  | 21.2% | 10.1 |  |
| 0074b | passed |  | 29.3% | 9.5 |  |
| 0079 | passed |  | 32.4% | 13.9 |  |
| 0080 | passed |  | 31.2% | 10.9 |  |
| 0085 | passed |  | 24.4% | 10.5 |  |
| 0088a | passed |  | 17.4% | 12.3 |  |
| 0088b | passed |  | 30.7% | 10.7 |  |
| 0089 | passed |  | 15.1% | 11.0 |  |
| 0090 | passed |  | 21.1% | 12.5 |  |
| 0092 | passed |  | 31.0% | 9.4 |  |
| 0093 | passed |  | 36.3% | 9.3 |  |
| 0097 | passed |  | 20.0% | 8.5 |  |
